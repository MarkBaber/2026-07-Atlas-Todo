# Deterministic fold over event log -> badges/streaks/XP. No side effects; replayable.
# Rules: docs/architecture.md section 9.
# unlock_badge (bottom) is the only write path: idempotent Achievement insert + badge_unlocked event.
from datetime import date, datetime, timedelta, timezone
from math import isqrt
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core import events as event_log
from backend.core.models import Achievement, XpState

PRIORITY_XP = {"low": 10, "med": 20, "high": 40}
CLAUDE_RUN_XP = 5
TODO_SYNC_NEW_FILE_XP = 5

# Badge key -> predicate over folded counters/state.
BADGE_PREDICATES = {
    "first_blood": lambda s: s["tasks_completed"] >= 1,
    "decathlon": lambda s: s["tasks_completed"] >= 10,
    "half_century": lambda s: s["tasks_completed"] >= 50,
    "double_century": lambda s: s["tasks_completed"] >= 200,
    "week_streak": lambda s: s["longest_streak"] >= 7,
    "monk": lambda s: s["longest_streak"] >= 30,
    "delegator": lambda s: s["claude_runs_done"] >= 10,
    "finisher": lambda s: s["projects_completed"] >= 1,
    "archivist": lambda s: s["todo_syncs"] >= 1,
}


def refresh(session: Any, tz: Optional[str] = "UTC") -> dict:
    """Fold the event log, persist XpState and newly unlocked Achievements (idempotent)."""
    from sqlalchemy import select

    from backend.core.models import Achievement, Event, XpState

    events = list(session.scalars(select(Event)))
    result = fold(events, tz)
    last_id = max((e.id for e in events), default=None)
    st = session.get(XpState, 1)
    if st is None:
        st = XpState(id=1)
        session.add(st)
    st.total_xp = result["xp"]
    st.level = result["level"]
    st.current_streak = result["streaks"]["current"]
    st.longest_streak = result["streaks"]["longest"]
    la = result["streaks"]["last_active_date"]
    st.last_active_date = date.fromisoformat(la) if la else None
    have = set(session.scalars(select(Achievement.key)))
    for key in result["badges"]:
        if key not in have:
            session.add(Achievement(key=key, event_id=last_id))
    session.flush()
    return result


def level_for_xp(xp: int) -> int:
    """level = floor(sqrt(xp/100)), computed in integers (exact)."""
    return isqrt(max(xp, 0) // 100)


def _get(ev: Any, name: str) -> Any:
    return ev.get(name) if isinstance(ev, dict) else getattr(ev, name, None)


def _local_day(ts: datetime, tz: Any) -> date:
    if ts.tzinfo is None:  # naive == UTC (event log convention)
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(tz).date()


def _xp_for(etype: str, payload: dict) -> int:
    if etype == "task_completed":
        return PRIORITY_XP.get(payload.get("priority"), PRIORITY_XP["low"])
    if etype == "claude_run" and payload.get("status") == "done":
        return CLAUDE_RUN_XP
    if etype == "todo_synced" and payload.get("new_file"):
        return TODO_SYNC_NEW_FILE_XP
    return 0


def fold(events: Iterable[Any], tz: Optional[str] = "UTC") -> dict:
    """Fold events into {xp, level, streaks, badges}. Pure; input order is irrelevant.

    Qualifying events (those awarding XP) mark a local calendar day active.
    Consecutive active days extend the streak; a gap resets it to 1; longest is kept.
    `streaks.current` is the run ending at the last active day (the caller
    decides whether it is at risk relative to "today").
    """
    zone = ZoneInfo(tz or "UTC")
    ordered = sorted(
        events,
        key=lambda e: (
            _get(e, "ts").replace(tzinfo=None)
            if _get(e, "ts").tzinfo is None
            else _get(e, "ts").astimezone(timezone.utc).replace(tzinfo=None),
            _get(e, "id") or 0,
        ),
    )
    s = {
        "xp": 0,
        "tasks_completed": 0,
        "claude_runs_done": 0,
        "projects_completed": 0,
        "todo_syncs": 0,
    }
    days: set[date] = set()
    for ev in ordered:
        etype = _get(ev, "type")
        payload = _get(ev, "payload") or {}
        gained = _xp_for(etype, payload)
        if etype == "task_completed":
            s["tasks_completed"] += 1
        elif etype == "claude_run" and payload.get("status") == "done":
            s["claude_runs_done"] += 1
        elif etype == "project_completed":
            s["projects_completed"] += 1
        elif etype == "todo_synced":
            s["todo_syncs"] += 1
        s["xp"] += gained
        if gained:
            days.add(_local_day(_get(ev, "ts"), zone))

    current = longest = run = 0
    prev: Optional[date] = None
    for d in sorted(days):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        longest = max(longest, run)
        current = run
        prev = d
    s["longest_streak"] = longest

    return {
        "xp": s["xp"],
        "level": level_for_xp(s["xp"]),
        "streaks": {
            "current": current,
            "longest": longest,
            "last_active_date": prev.isoformat() if prev else None,
        },
        "badges": [k for k, pred in BADGE_PREDICATES.items() if pred(s)],
    }


def rebuild_cache(session: Session, tz: Optional[str] = "UTC") -> dict:
    """Admin path: drop the derived caches (XpState, Achievement) and rebuild them from
    the event log through the same `refresh` path the API uses. Idempotent; returns the fold.
    """
    session.execute(delete(Achievement))
    session.execute(delete(XpState))
    session.flush()
    return refresh(session, tz)


def unlock_badge(
    session: Session, key: str, ts: Optional[datetime] = None
) -> Optional[Achievement]:
    """Unlock badge `key` once. Returns the new Achievement, or None if already unlocked.

    Idempotent: Achievement.key is unique, so a replay (or a race) can never create a
    second row, and `badge_unlocked` is emitted only when a row was actually inserted.
    """
    if session.scalar(select(Achievement.id).where(Achievement.key == key)) is not None:
        return None
    ts = ts or datetime.now(timezone.utc)
    achievement = Achievement(key=key, unlocked_at=event_log._utc_naive(ts))
    try:
        with session.begin_nested():
            session.add(achievement)
    except IntegrityError:
        return None
    event_log.emit(
        session,
        "badge_unlocked",
        "achievement",
        achievement.id,
        {
            "achievement_id": achievement.id,
            "key": key,
            "unlocked_at": achievement.unlocked_at.isoformat(),
        },
        ts=ts,
    )
    return achievement
