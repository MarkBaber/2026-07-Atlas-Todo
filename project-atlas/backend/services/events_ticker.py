# Periodic producers for time-driven notifications: token window reset and streak-at-risk.
import asyncio

from sqlalchemy import select

from backend.core.events import Event as LogEvent
from backend.core.models import Event
from backend.services import notifications, token_tracker

INTERVAL_SECONDS = 60


def tick(session, window_state: dict, notified: set, clock=None) -> None:
    clock = clock or notifications.SystemClock()
    token_tracker.check_window_reset(session, window_state, clock.now())
    notifications.check_streak_at_risk(
        session, notifications.BROKER, list(session.scalars(select(Event))) + list(session.scalars(select(LogEvent))), clock,
        notified=notified,
    )


async def run(session_scope, interval: float = INTERVAL_SECONDS) -> None:
    window_state: dict = {}
    notified: set = set()
    while True:
        try:
            with session_scope() as s:
                tick(s, window_state, notified)
        except Exception:  # a failed tick must never kill the loop (e.g. tables not created yet)
            pass
        await asyncio.sleep(interval)
