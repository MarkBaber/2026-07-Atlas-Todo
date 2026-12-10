# In-app notifications (IN-04): SSE frames gated by per-kind prefs toggles.
# Only events from contracts/sse-events.md are emitted; payload shapes are unchanged.
import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Optional

from sqlalchemy.orm import Session

from backend.core.models import UserPrefs
from backend.services.gamification import Clock, streak_status

# SSE event name -> toggle key stored under UserPrefs.data["notifications"].
TOGGLES = {
    "streak_at_risk": "streak_at_risk",
    "token_window_reset": "reset",
    "run_completed": "run_finished",
    "badge_unlocked": "badge",
}
EVENING_HOUR = 18  # local hour from which a streak-at-risk notice may fire


def is_enabled(session: Session, event: str) -> bool:
    """Notification events default to on; unknown events are never notifications."""
    if event not in TOGGLES:
        return False
    prefs = session.get(UserPrefs, 1)
    toggles = ((prefs.data if prefs else None) or {}).get("notifications", {})
    return bool(toggles.get(TOGGLES[event], True))


def set_toggle(session: Session, event: str, enabled: bool) -> None:
    if event not in TOGGLES:
        raise ValueError(f"not a notification event: {event}")
    prefs = session.get(UserPrefs, 1)
    if prefs is None:
        prefs = UserPrefs(id=1, data={})
        session.add(prefs)
    data = dict(prefs.data or {})
    data["notifications"] = {**data.get("notifications", {}), TOGGLES[event]: enabled}
    prefs.data = data  # reassign so the JSON column registers the change
    session.flush()


class Broker:
    """In-process fan-out to SSE subscribers (one queue per open stream)."""

    def __init__(self) -> None:
        self._subs: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def publish(self, session: Session, event: str, payload: dict[str, Any]) -> bool:
        """Send `event` to subscribers unless its toggle is off. Returns True if sent."""
        if not is_enabled(session, event):
            return False
        frame = format_frame(event, payload)
        for q in list(self._subs):
            q.put_nowait(frame)
        return True


def format_frame(event: str, payload: dict[str, Any]) -> str:
    data = {**payload, "ts": payload.get("ts") or datetime.now(timezone.utc).isoformat()}
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def frames(broker: Broker) -> AsyncIterator[str]:
    """Body of GET /api/events/stream."""
    q = broker.subscribe()
    try:
        yield ": connected\n\n"
        while True:
            yield await q.get()
    finally:
        broker.unsubscribe(q)


def check_streak_at_risk(
    session: Session,
    broker: Broker,
    events: list,
    clock: Clock,
    tz: str = "UTC",
    notified: Optional[set] = None,
) -> bool:
    """Publish `streak_at_risk` once per local date, in the evening, when at risk."""
    from zoneinfo import ZoneInfo

    status = streak_status(events, clock, tz)
    if not status["at_risk"]:
        return False
    now = clock.now()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(ZoneInfo(tz))
    if local.hour < EVENING_HOUR:
        return False
    day = local.date().isoformat()
    if notified is not None and day in notified:
        return False
    sent = broker.publish(
        session,
        "streak_at_risk",
        {"current_streak": status["current"], "date": day, "ts": now.isoformat()},
    )
    if sent and notified is not None:
        notified.add(day)
    return sent
