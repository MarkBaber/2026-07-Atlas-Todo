# Append-only domain event log (task_completed, streak_day, claude_run, ...).
# Single source of truth for gamification + token accounting.
# Public API is emit() and query() only: there is deliberately no update or delete.
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Index, Integer, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.core.database import Base


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_type_ts", "type", "ts"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime, nullable=False)  # naive UTC
    type: Mapped[str] = mapped_column(String, nullable=False)
    subject_type: Mapped[str] = mapped_column(String, nullable=False)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


def _utc_naive(ts: datetime) -> datetime:
    if ts.tzinfo is not None:
        ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    return ts


def emit(
    session: Session,
    type: str,
    subject_type: str,
    subject_id: int,
    payload: Optional[dict[str, Any]] = None,
    ts: Optional[datetime] = None,
) -> Event:
    """Append one event in the caller's transaction and return it."""
    event = Event(
        ts=_utc_naive(ts or datetime.now(timezone.utc)),
        type=type,
        subject_type=subject_type,
        subject_id=subject_id,
        payload=payload or {},
    )
    session.add(event)
    session.flush()
    return event


def query(
    session: Session,
    type: Optional[str] = None,
    since: Optional[datetime] = None,
) -> list[Event]:
    """Events oldest-first (ts, then id), optionally filtered by type and ts >= since."""
    stmt = select(Event)
    if type is not None:
        stmt = stmt.where(Event.type == type)
    if since is not None:
        stmt = stmt.where(Event.ts >= _utc_naive(since))
    return list(session.scalars(stmt.order_by(Event.ts, Event.id)))
